part of '../lead_form_screen.dart';

mixin _LeadFormCustomFields on _LeadFormBase, _LeadFormPickers {
  Widget _buildCustomFieldsSection() {
    final defs = [..._customFieldDefs]
      ..sort((a, b) => a.displayOrder.compareTo(b.displayOrder));
    return Column(
      key: _customFieldsSectionKey,
      children: [
        for (final def in defs) ...[
          _buildCustomFieldInput(def),
          const SizedBox(height: 16),
        ],
      ],
    );
  }

  Widget _buildCustomFieldInput(CustomFieldDefinition def) {
    final label = def.isRequired ? '${def.label} *' : def.label;
    switch (def.fieldType) {
      case CustomFieldType.text:
      case CustomFieldType.number:
        return FloatingLabelInput(
          label: label,
          controller: _customFieldControllers.putIfAbsent(
            def.key,
            () => TextEditingController(
              text: _customFieldValues[def.key]?.toString() ?? '',
            ),
          ),
          maxLength: 500,
          keyboardType: def.fieldType == CustomFieldType.number
              ? const TextInputType.numberWithOptions(decimal: true)
              : null,
          inputFormatters: def.fieldType == CustomFieldType.number
              ? [FilteringTextInputFormatter.allow(RegExp(r'[0-9.\-]'))]
              : null,
          onChanged: (v) {
            _customFieldValues[def.key] =
                def.fieldType == CustomFieldType.number
                ? (v.trim().isEmpty ? null : v.trim())
                : v;
          },
        );
      case CustomFieldType.textarea:
        return TextAreaField(
          label: label,
          controller: _customFieldControllers.putIfAbsent(
            def.key,
            () => TextEditingController(
              text: _customFieldValues[def.key]?.toString() ?? '',
            ),
          ),
          maxLines: 4,
          onChanged: (v) => _customFieldValues[def.key] = v,
        );
      case CustomFieldType.date:
        final current = _customFieldValues[def.key];
        DateTime? dt;
        if (current is String && current.isNotEmpty) {
          dt = DateTime.tryParse(current);
        }
        return _DateField(
          label: label,
          value: dt,
          onTap: _isLoading
              ? null
              : () => _pickDate(
                  initial: dt,
                  onSelect: (d) => setState(() {
                    _customFieldValues[def.key] = _formatDate(d);
                  }),
                ),
          onClear: dt == null || _isLoading
              ? null
              : () => setState(() => _customFieldValues[def.key] = null),
        );
      case CustomFieldType.dropdown:
        final current = _customFieldValues[def.key]?.toString();
        final selected = def.options.firstWhere(
          (o) => o.value == current,
          orElse: () => const CustomFieldOption(value: '', label: ''),
        );
        return _PickerField(
          label: label,
          value: selected.value.isEmpty ? 'Select' : selected.label,
          onTap: _isLoading ? null : () => _showCustomDropdownPicker(def),
        );
      case CustomFieldType.checkbox:
        final value = _customFieldValues[def.key] == true;
        return Container(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
          decoration: BoxDecoration(
            color: AppColors.gray50,
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: AppColors.border),
          ),
          child: Row(
            children: [
              Expanded(child: Text(label, style: AppTypography.body)),
              Switch(
                value: value,
                onChanged: _isLoading
                    ? null
                    : (v) => setState(() => _customFieldValues[def.key] = v),
              ),
            ],
          ),
        );
    }
  }

  void _showCustomDropdownPicker(CustomFieldDefinition def) {
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) => _PickerBottomSheet(
        title: def.label,
        options: [
          _PickerOption(
            label: 'None',
            isSelected: (_customFieldValues[def.key]?.toString() ?? '').isEmpty,
            onTap: () {
              setState(() => _customFieldValues[def.key] = null);
              Navigator.pop(context);
            },
          ),
          for (final opt in def.options)
            _PickerOption(
              label: opt.label,
              isSelected: _customFieldValues[def.key]?.toString() == opt.value,
              onTap: () {
                setState(() => _customFieldValues[def.key] = opt.value);
                Navigator.pop(context);
              },
            ),
        ],
      ),
    );
  }
}
